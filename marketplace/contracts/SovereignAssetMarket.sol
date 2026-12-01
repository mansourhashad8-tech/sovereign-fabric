// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @title SovereignAssetMarket
/// @notice Non-custodial purchase registry. Every payment is forwarded to the
/// immutable beneficiary in the same transaction; the contract holds no funds.
contract SovereignAssetMarket {
    address payable public immutable beneficiary;
    address public immutable publisher;

    mapping(bytes32 => uint256) public priceOf;
    mapping(bytes32 => address) public buyerOf;

    event AssetListed(bytes32 indexed assetHash, uint256 priceWei);
    event AssetPurchased(
        bytes32 indexed assetHash,
        address indexed buyer,
        uint256 amountWei
    );

    error NotPublisher();
    error InvalidPrice();
    error InsufficientPayment();
    error TransferFailed();

    constructor(address payable beneficiary_) {
        if (beneficiary_ == address(0)) revert InvalidPrice();
        beneficiary = beneficiary_;
        publisher = msg.sender;
    }

    function list(bytes32 assetHash, uint256 priceWei) external {
        if (msg.sender != publisher) revert NotPublisher();
        if (priceWei == 0) revert InvalidPrice();
        priceOf[assetHash] = priceWei;
        emit AssetListed(assetHash, priceWei);
    }

    function purchase(bytes32 assetHash) external payable {
        uint256 price = priceOf[assetHash];
        if (msg.value < price || price == 0) revert InsufficientPayment();
        buyerOf[assetHash] = msg.sender;
        emit AssetPurchased(assetHash, msg.sender, msg.value);
        (bool ok, ) = beneficiary.call{value: msg.value}("");
        if (!ok) revert TransferFailed();
    }
}
